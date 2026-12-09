package lab;

import org.openjdk.jcstress.annotations.*;
import org.openjdk.jcstress.infra.results.II_Result;

@JCStressTest
@State
@Outcome(id = "0, -1", expect = Expect.ACCEPTABLE, desc = "Flag was false.")
@Outcome(id = "1, 42", expect = Expect.ACCEPTABLE, desc = "Payload observed.")
@Outcome(id = "1, 0", expect = Expect.ACCEPTABLE_INTERESTING, desc = "Flag observed with default payload.")
@Outcome(expect = Expect.FORBIDDEN, desc = "Unexpected result.")
public class PlainMessage {
    int payload;
    boolean ready;

    @Actor
    public void writer() {
        payload = 42;
        ready = true;
    }

    @Actor
    public void reader(II_Result result) {
        boolean observed = ready;
        result.r1 = observed ? 1 : 0;
        result.r2 = observed ? payload : -1;
    }
}
